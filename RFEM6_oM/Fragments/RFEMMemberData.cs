/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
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

using System.Collections.Generic;
using System.ComponentModel;
using BH.oM.Base;
using BH.oM.Structure.Elements;
using BH.oM.Adapters.RFEM6.Fragments.Enums;

namespace BH.oM.Adapters.RFEM6.Fragments
{
    [Description("RFEM member data that a BHoM bar cannot store on its own. Used for rigid members, which have no BHoM bar type and often no cross-section, for members oriented by a help node, and for nodes RFEM places along a member.")]
    public class RFEMMemberData : IFragment
    {
        [Description("RFEM member type name when it has no BHoM equivalent, for example Rigid. Empty for ordinary beams, trusses and tie members.")]
        public virtual string MemberType { get; set; } = "";

        [Description("Node RFEM uses to orient the member when the rotation is defined by a help node rather than an angle.")]
        public virtual Node RotationHelpNode { get; set; } = null;

        [Description("Local plane of the member that contains the rotation help node: XY points the local y-axis at it, XZ the local z-axis. Only used with a help node.")]
        public virtual MemberRotationPlane RotationPlane { get; set; } = MemberRotationPlane.XY;

        [Description("Nodes RFEM places along the member, between its ends. These are not extra bar ends, and each node keeps its own support.")]
        public virtual List<Node> NodesOnMember { get; set; } = new List<Node>();
    }
}

