/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2026, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System;
using System.Collections.Generic;
using System.Linq;

using BH.oM.Adapters.RFEM6.IntermediateDatastructure.Geometry;
using BH.oM.Structure.Elements;
using BH.oM.Structure.MaterialFragments;
using BH.oM.Structure.SectionProperties;
using BH.oM.Structure.SurfaceProperties;
using StructureCore = Dlubal.Api.Rfem.StructureCore;

namespace BH.Adapter.RFEM6
{
    public partial class RFEM6Adapter
    {
        /***************************************************/
        /**** Adapter overload method                   ****/
        /***************************************************/

        // Called by the base Push before each Create. The first call for a type group (refresh) reads the first free
        // number from the model snapshot and the create queue, later calls increment it. The Create methods keep the
        // assigned number unless the object is matched to an existing RFEM object or the number is taken.
        // Loads and load cases return null: load numbers are only unique within a load case and load cases keep their BHoM Number.
        protected override object NextFreeId(Type objectType, bool refresh = false)
        {
            int index;

            if (!refresh && m_FreeIds.TryGetValue(objectType, out index))
            {
                index++;
                m_FreeIds[objectType] = index;
                return index;
            }

            HashSet<int> usedNumbers = UsedRfemNumbers(objectType);
            if (usedNumbers == null)
                return null;

            index = GetNextFreeNumber(usedNumbers);
            m_FreeIds[objectType] = index;
            return index;
        }

        /***************************************************/
        /**** Private Methods                           ****/
        /***************************************************/

        private HashSet<int> UsedRfemNumbers(Type objectType)
        {
            if (typeof(Node).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Node>();
            if (typeof(RFEMLine).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Line>();
            if (typeof(Bar).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Member>();
            if (typeof(Panel).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Surface>();
            if (typeof(Opening).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Opening>();
            if (typeof(IMaterialFragment).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Material>();
            if (typeof(ISectionProperty).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.CrossSection>();
            if (typeof(ISurfaceProperty).IsAssignableFrom(objectType))
                return UsedNumbers<StructureCore.Thickness>();

            return null;
        }

        /***************************************************/

        protected static int GetNextFreeNumber(HashSet<int> usedNumbers)
        {
            int number = usedNumbers == null || usedNumbers.Count == 0 ? 1 : usedNumbers.Max() + 1;
            while (usedNumbers != null && usedNumbers.Contains(number))
                number++;

            return number;
        }

        /***************************************************/
        /**** Private Fields                            ****/
        /***************************************************/

        private Dictionary<Type, int> m_FreeIds = new Dictionary<Type, int>();

        /***************************************************/
    }
}



