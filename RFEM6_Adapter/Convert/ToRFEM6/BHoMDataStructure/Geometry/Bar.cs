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
using System.Text;

using BH.oM.Adapter;
using BH.oM.Base;
using BH.oM.Structure.Elements;
using BH.Engine.Adapter;
using BH.Engine.Base;

using BH.oM.Adapters.RFEM6.IntermediateDatastructure.Geometry;
using BH.Engine.Adapters.RFEM6;
using StructureCore = Dlubal.Api.Rfem.StructureCore;

namespace BH.Adapter.RFEM6
{
    public static partial class Convert
    {
        public static StructureCore.Member ToRFEM6(this Bar bar)
        {
            StructureCore.Member rfMember = new StructureCore.Member()
            {
                No = bar.GetRFEM6ID(),
                Type = bar.FEAType.ToRFEM6(),
                Line = bar.FindFragment<RFEMLine>().GetRFEM6ID(),
                CrossSectionStart = bar.SectionProperty.GetRFEM6ID(),
                CrossSectionEnd = bar.SectionProperty.GetRFEM6ID(),
            };

            ApplyMemberRotationFromBar(rfMember, bar);

            string comment = bar.ToRFEM6Comment();
            if (comment != null)
                rfMember.Comment = comment;

            return rfMember;
        }

        private static void ApplyMemberRotationFromBar(StructureCore.Member rfMember, Bar bar)
        {
            // BHoM OrientationAngle and RFEM member rotation_angle are both radians.
            double rotationAngleRadians = bar.OrientationAngle;
            rfMember.RotationAngle = rotationAngleRadians;

            bool isRotated = Math.Abs(rotationAngleRadians) > BH.oM.Geometry.Tolerance.Angle;
            rfMember.IsRotated = isRotated;
            if (isRotated)
                rfMember.RotationSpecificationType = StructureCore.Member.Types.RotationSpecificationType.ByAngle;
        }

    }
}



